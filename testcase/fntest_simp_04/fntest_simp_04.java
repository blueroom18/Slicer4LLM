public class fntest_simp_04 {
    public static int f1(){return 1;}
    public static int f2(){return 2;}
    public static int f3(){return 3;}
    
    public static void f4(){
        int a = f1();
        int b = f2();
        int c = f3();
        int d = a + b;
        int e = c + 4;
        System.out.println(d);
        System.out.println(e);
    }

    public static void main(String[] args) {
        f4();
    }
}